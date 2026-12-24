import Vue from 'vue'
import Vuex from 'vuex'
import {
  getToken,
  setToken,
  removeToken,
  getUsername,
  setUsername,
  removeUsername
} from '@/utils/auth'

Vue.use(Vuex)

export default new Vuex.Store({
  state: {
    token: getToken() || '',
    username: getUsername() || ''
  },
  mutations: {
    SET_TOKEN(state, token) {
      state.token = token
      setToken(token)
    },
    SET_USERNAME(state, username) {
      state.username = username
      setUsername(username)
    },
    CLEAR(state) {
      state.token = ''
      state.username = ''
      removeToken()
      removeUsername()
    }
  },
  getters: {
    token: state => state.token,
    username: state => state.username,
    isAdmin: state => state.username === 'admin'
  }
})
